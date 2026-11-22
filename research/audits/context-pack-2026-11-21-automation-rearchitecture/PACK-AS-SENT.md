# CONTEXT PACK — context-pack-2026-11-21-automation-rearchitecture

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

# FILE: research/audits/context-pack-2026-11-21-automation-rearchitecture/A-STATE.md (lines 1,42)

# A-STATE — the operator's settled rulings for this re-architecture

These are the Chair's own decisions, given in a grilling session on 2026-11-21, recorded here as the
frame the reviewer must work inside. They are **settled**: the round is not asked to re-open them,
only to recommend how to build them.

**R1 — Scope.** The subject is the whole kernel with the automation substrate as the first stratum.

**R2 — The objective.** Clear the refusal gate. Each automation must be created through a process that
validates its production-grade rigour, so that everything always operationalizes itself without
regressions. An automation must be able to execute for `[testing, production]`: unattended execution
runs in **testing** status until the operator reviews its quality, and fully autonomous execution is
then a **status flip**.

**R3 — Ceilings.** No run ceiling and no active budget enforcement. The infrastructure for ceilings
**remains in place**, but everything must be limitless and autonomous.

**R4 — The lifecycle.** Four states: `proposed`, `testing`, `production`, `retired`. Testing runs on
the **real** cadence against **real** work, because a dry run cannot prove an automation
operationalizes itself. Only the Chair flips `testing → production`. There is no shadow mode.

**R5 — The quality dossier.** One generated artefact per automation carrying seven things: its
declaration; its run history with failures **by class**; the checks it must pass and their latest
verdicts; **what it actually wrote, measured rather than declared**; rubric/judge verdicts; tokens
and cost per run; and a **regression probe** that runs the same automation against a fixed input
twice and compares the two outputs. The operator named the measured-writes item and the twice-run
probe as the load-bearing pair.

**R6 — Backoff.** Retained, alongside unlimited ceilings. The **condition** that triggers backoff is
the open question of this round. The operator's own framing: it must distinguish an agent failure,
an operational failure, an efficacy failure, and a rubric/validation failure.

**R7 — Population.** The lifecycle applies to all three classes — operations, wake schedules, and
adopted units — and **testing is the migration default**, because none of the existing rows has ever
been reviewed.

## What the operator is not asking for

- Not a new scheduler, and not a replacement for the two existing scheduling tiers.
- Not the removal of the ceiling *code* — R3 keeps it, disarmed.
- Not a relaxation of the kernel's laws (C-LAW); several of them bear directly on this design.
- Not a design that assumes failures are rare. The measured estate says otherwise (B-EVIDENCE).

# SECTION B-EVIDENCE

# FILE: research/audits/context-pack-2026-11-21-automation-rearchitecture/B-EVIDENCE.md (lines 1,106)

# B-EVIDENCE — what the live instance and the source actually measure

Every figure below is re-derivable by `census_rearchitecture.py` in this directory, which is read-only
and leads its output with its own timestamp. **The heartbeat is live**, so these are a snapshot at
`2026-11-21T00:31:42Z` on repo `3c84da4`; a count taken later is a different count. Population for
every row: the live instance database, opened `immutable=1` so the census takes no lock.

## B1 — The refusal estate is near-total, and backoff dominates it

| measure | value |
|---|---|
| dispatches, all time | **17,600** |
| … outcome `refused` | **17,205** |
| … outcome `dispatched` | **389** |
| … outcome `crashed` | **6** |
| dispatches today (`spawned_at` ≥ start of day) | 45: **44 refused, 1 dispatched** |

Refusal reasons, grouped from `dispatches.why` over the last day (a dispatch may name two causes, so
the rows overlap):

| reason as recorded | n |
|---|---|
| `the work it could claim is backing off after repeated failures` | 839 |
| `no claimable work` | 496 |
| `executive has delivered its allowance for the day (12 of 12 results); … backing off` | 154 |
| `the only work it could claim is backing off after repeated failures` | 116 |
| `career-pipeline has used its daily attempt ceiling (40 of 40 runs started); … backing off` | 96 |
| `freelance-agency has used its daily attempt ceiling (40 of 40 runs started); … backing off` | 88 |
| `freelance-agency has used its daily attempt ceiling (40 of 40 runs started)` | 88 |
| `executive has delivered its allowance for the day (12 of 12 results)` | 85 |

**Backoff is named in roughly a thousand of the day's refusals; the ceilings named in a few hundred.**
R3 removes the ceilings. Backoff is the larger term, and R6 keeps it.

## B2 — Runs fail two times in three, and the class column is blank for half of them

| measure | value |
|---|---|
| runs, all time | **1,074** |
| … `succeeded` | 316 |
| … `failed` | **711** |
| … `timeout` | 47 |

Failures by the class the kernel wrote on the row:

| `runs.failure_class` | n |
|---|---|
| **(null) — no class written** | **351** |
| `unknown` | 217 |
| `no_output` | 74 |
| `permission` | 69 |

**568 of 711 failed runs (80%) carry no usable mechanism**: a third have no class at all and a third
say `unknown`. The remaining 143 are `no_output` and `permission`.

## B3 — The schedule health columns disagree with each other

| measure | value |
|---|---|
| schedules, total | **88** |
| … enabled | **50** |
| … recurring | 62 total, **27 enabled** |
| … wake | 26 total, **23 enabled** |
| … `failure_streak <> 0` | **0** |
| … `missed <> 0` | **22** |
| … `next_run_at IS NULL` | 15 (of 88) |
| schedule kinds the vocabulary declares | `wake`, `recurring` — there is no `event` kind |

`failure_streak` is zero on every row while 22 rows carry `missed`. The estate is not reporting its
own condition through the column that is supposed to carry it.

## B4 — The estate

| measure | value |
|---|---|
| departments | 11 (10 active) |
| employees | 29 (20 active, 9 probation) |
| tasks | 4,675 |
| operations (`kind='recurring'`) | 62, of which **27 enabled** |
| adopted automations (separate registry) | 37 rows: 34 systemd-user, 3 crontab; `health` NULL on all 37 |
| installed user timers not in that registry | 5 |
| crontab jobs, daemon dead | 3 |

## B5 — The two retry mechanisms, and what they do not share

Measured from source, not from a doc:

| fact | value | source |
|---|---|---|
| `backed_off()` reads `runs.failure_class` | **false** | `holon/execution/service.py` |
| `backed_off()` groups by | `t.parent_id, t.stage` | same |
| `backed_off()` ladder | `min(10min * 2 ** (n - n0), 1 day)` | same |
| `backed_off()` threshold key | `[healing] run_failures_for_incident` | same |
| `_retry_or_fail()` reads `runs.failure_class` | **false** | `holon/execution/work.py` |
| `FAILURE_CLASSES` the vocabulary declares | `permission`, `route_timeout`, `missing_dependency`, `invalid_configuration`, `tools_refused`, `no_output`, `deadline`, `unknown` | `holon/core/vocab.py` |
| `DISPATCH_OUTCOMES` | `dispatched`, `refused`, `crashed`, `spawn_failed` | same |
| `take_due()` advances `next_run_at` before the firing | **true** | `holon/execution/schedules.py` |

So the kernel has three vocabularies — how a **run** failed, how a **dispatch** ended, and how a
**schedule** is doing — and no code path joins them. `backed_off()` is the only mechanism that gates
the work, and it is blind to all three.

## B6 — The working tree

56 dirty paths at `3c84da4`. The repo's own law makes uncommitted code under `holon/` live on the next
heartbeat tick, and `holon doctor` reports that as an error.

# SECTION C-LAW

# FILE: research/audits/context-pack-2026-11-21-automation-rearchitecture/C-LAW.md (lines 1,43)

# C-LAW — the rules a proposal must survive

Verbatim or closely paraphrased from `AGENTS.md` (the kernel's own law, enforced by `holon lint`,
`holon doctor` and the suite) and `docs/INTENT.md` (the design laws). Several bear directly on this
re-architecture, so they are constraints on the answer, not background.

**Kernel laws** (`AGENTS.md`, "Laws"):

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`. A class that named a
   product would be a class the next harness could not use.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.**

**Design laws** (`docs/INTENT.md`, "Design laws"):

- **Every word is a mechanism.** A term with no mechanism is deleted or marked planned.
- **Authority is explicit and authenticated.**
- **Learning is measured, not narrated.**
- **The organization changes itself only through its own pipeline**, under the same approvals as any
  other work.

**Standing constraints from the Chair for this work** (A-STATE R1–R7), which operate as law here:

- Ceilings stay **disarmed**, not deleted (R3).
- Testing is the **migration default** for every existing row (R7).
- Only the Chair flips `testing → production` (R4).
- The dossier's measured-writes item and twice-run probe are **mandatory**, not optional (R5).

**The verification bar this repo holds itself to** (`AGENTS.md`, "Verify a change"):

- `python3 -m unittest discover -s tests -t .`
- `python3 -m holon --home "$(mktemp -d)" lint --strict` — zero errors and zero warnings before commit.
- A defect found by a real run gets a **guard test and a ledger row in the same commit**.
- A new config key is documented in `docs/BYLAWS.md` §6 or lint fails.
- An interface package is done only when **one test crosses the seam with the other side's real
  artifact**.

# SECTION D-ASK

# FILE: research/audits/context-pack-2026-11-21-automation-rearchitecture/D-ASK.md (lines 1,79)

# D-ASK — the open decisions, with the proponent's proposal and the falsifier for each

Five decisions are open. Each row states the proposal being put forward, why it is proposed, and what
evidence would prove it wrong. **The reviewer is asked to recommend, not merely to approve**: where the
proposal is wrong, the round should say what should replace it.

---

## Q1 — The failure taxonomy: what kinds of failure exist, and what each one *means for retrying*

**Proposal.** Five modes, derived from evidence the kernel already records, because R3 removes the
ceilings and leaves the breaker as the only thing standing between "limitless" and "unbounded waste".

| mode | triggered by | response |
|---|---|---|
| **agent** | run failed, class ∈ {`route_timeout`, `no_output`, `deadline`}; or dispatch `crashed` | retry the same stage |
| **operational** | run failed, class ∈ {`permission`, `missing_dependency`, `invalid_configuration`, `tools_refused`}; or dispatch `spawn_failed` | do **not** retry on a clock; wait for a repair signal |
| **efficacy** | the run **succeeded** but verification failed, or the grade fell below its floor | **no retry** — a rework (a new plan stage carrying the failure) |
| **rubric** | the run succeeded but the result violates the contract, or the judge rejects on rubric | retry with feedback, bounded, then reclassify as efficacy |
| **unknown** | class = `unknown` | retry once as agent, then reclassify as operational |

**Why.** `backed_off()` gates all work and reads none of the three vocabularies (B5). Three of the five
responses are *not* "wait longer" — operational waits for a repair, efficacy waits for a rework, rubric
waits for a better attempt — which is what makes R3 safe.

**Falsifier — and this is the serious one.** The mapping is written against `runs.failure_class`, but
**568 of 711 failures (80%) carry no usable class** (B2: 351 null, 217 `unknown`). A taxonomy keyed on
that column is blind on four failures in five. If the proposal cannot say what happens when the class
is absent, it is not implementable as written.

---

## Q2 — The ladder: what key, and what numbers

**Proposal.** Key the breaker on `(work, stage, mode)` rather than `(work, stage)`, because today one
counter serves every failure kind and a job that failed operationally three times shares a bucket with
one agent failure. Agent keeps the existing `10 min × 2^(n−n₀)` capped at one day; rubric retries at
most twice then becomes efficacy; operational and efficacy have **no time ladder at all**.

**Falsifier.** If a per-mode counter fragments the evidence so that no single mode ever reaches its
threshold, the incident never opens and the breaker never engages — the estate reads healthy while
nothing runs, which is the exact failure the last round found.

---

## Q3 — Escalation: which modes may ever be silent

**Proposal.** operational opens an incident at **n₀ = 1** (a permission fault is never transient enough
to wait for); agent at n₀ = 3; unknown at 2; efficacy never opens one but **is counted** and surfaced
in the dossier; rubric is silent until it reclassifies.

**Why it matters here.** `failure_streak` is zero on all 88 schedules while 22 carry `missed` (B3). The
estate's existing escalation channel is already not reporting its own condition. The operator's success
condition is *zero silent failures*, so every mode needs a declared audience.

**Falsifier.** If operational-at-1 produces incident volume that buries the Chair, the threshold is
wrong and the round should price the alternative.

---

## Q4 — Re-arm: what releases a gated failure

**Proposal.** A repair signal, not a clock. An operationally-backed-off stage resumes when the relevant
check passes again — the department's `smoke` check, or `holon doctor` clearing the matching check id.
An efficacy-backed-off stage resumes only on a human `holon task replan`, or on the next firing
producing fresh work. Every transition writes an event.

**Falsifier.** If no check id exists that corresponds to a given failure class, the gate has nothing to
wait on and the proposal silently degrades into the timer it was meant to replace.

---

## Q5 — What the reviewer should challenge in the whole shape

Beyond the four: the round is asked to say whether the five-mode split is the right *axis* at all.
`FAILURE_CLASSES` names a **mechanism** (what broke, hence who repairs it); the five modes name a
**retry disposition**. They are orthogonal. If the reviewer judges that a single axis would be simpler
and no less safe — or that a different split would catch the 80% unclassified — that is the most
valuable finding this round can return.

# SECTION E-LENSES

# FILE: research/audits/context-pack-2026-11-21-automation-rearchitecture/E-LENSES.md (lines 1,44)

# E-LENSES — what each answer must produce

Each lens is an instrument, not a topic. A finding that does not come through one of these is not in
scope for this round.

**L1 — Implementability against the 80%.** For every proposed rule: what does it do on a run whose
`failure_class` is NULL or `unknown`? A rule with no answer for the commonest case is a rule that will
not be written. The proposal must state the behaviour, not imply it.

**L2 — Does the bound actually bound?** R3 removes ceilings and keeps backoff as the only brake. For
each mode, name the worst case: what sequence of events makes this automation consume unbounded
resources, and which line stops it. If the answer is "a human notices", the design has failed its own
success condition.

**L3 — Can the operator see it?** For each mode, what does a human see, where, and how long after it
starts? The estate already has a column (`failure_streak`) that reads zero over 22 missed windows; a
proposal that adds a new invisible counter has repeated that mistake with different spelling.

**L4 — What does it cost the normal case?** 389 dispatches succeeded all-time against 17,205 refused.
Whatever is proposed must not make the *successful* path slower, more fragile, or more likely to be
refused. Say what the common path pays.

**L5 — Does it survive the kernel's own laws?** Check each proposal against C-LAW: stdlib only, no
harness named, enumerations in `vocab.py`, schema changes as new migrations, tests first, a guard test
and a ledger row per defect.

**L6 — What would falsify the recommendation?** For each recommendation, name the observation that
would prove it wrong. A recommendation with no falsifier is a preference.

# Output contract

Answer in five numbered sections, one per question in D-ASK.

For each: **recommendation** (one paragraph, decidable), then **reasons** (what in A/B/C/D it rests
on, cited by section letter), then **what would prove it wrong**, then **what it costs the common
path**.

Then a sixth section: **the three highest-value things this design still gets wrong**, ranked, each
with the evidence that would settle it.

Treat the pack's claims as **CLAIMS TO AUDIT, not as ground truth**. Where a claim is unsupported by
the artefacts, say so and say what evidence is missing — "not in evidence" is a valid and useful
answer. Do not restate the proposal back in different words; the round is only worth sending if it
returns something the proposer did not already think.

# SECTION F1-BACKOFF

# FILE: holon/execution/service.py (lines 4149,4169)

    def backed_off(self) -> list[str]:
        """Stages whose runs keep failing wait before the next try: 10 min after reaching the incident
        threshold, doubling with every further failure, at most a day. Retrying a broken harness at
        every wake fixes nothing; the incident does."""
        n0 = int(self.config["healing"]["run_failures_for_incident"])
        out = []
        # The unit is the JOB, not the stage. A stage that runs and fails is retried as a NEW stage
        # (`_retry_or_fail`), so counting per stage put every failure in a bucket of one and the
        # back-off never engaged — and with `max_attempts` at 2 and the threshold at 3, the
        # INCIDENT never opened either. A command that fails every night ended its work `failed`
        # and told nobody. Grouped by the work and the stage: the same job, the same stage, failing.
        for r in self.wconn.execute(
                "SELECT max(r.task_id) AS task_id, count(*) AS n, max(r.ended_at) AS last FROM runs r "
                "JOIN tasks t ON t.id=r.task_id WHERE r.status='failed' AND t.status='ready' "
                "GROUP BY t.parent_id, t.stage HAVING n>=?", (n0,)).fetchall():
            wait = min(timedelta(minutes=10) * 2 ** (r["n"] - n0), timedelta(days=1))
            if r["last"] and datetime.strptime(r["last"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc) \
                    + wait > datetime.now(timezone.utc):
                out.append(r["task_id"])
        return out


# SECTION F2-RETRY

# FILE: holon/execution/work.py (lines 919,927)

    def _retry_or_fail(self, work: dict, failed_stage: dict, reason: str, actor: str | None) -> None:
        last_exec = self.latest(work["id"], "execute") or {"attempt": 1, "assignee": None}
        self.rules.on_rework(work, failed_stage, reason)
        if last_exec["attempt"] < work["max_attempts"]:
            self._add_stage(work, "execute", [failed_stage["id"]], attempt=last_exec["attempt"] + 1,
                            assignee=last_exec["assignee"] or self.executor_of(work["id"]))
        else:
            self._finish(work, "failed", reason, actor, blocked_reason=reason)


# SECTION F3-CLASSES

# FILE: holon/core/vocab.py (lines 151,170)

FAILURE_CLASSES = (
    "permission",            # the process was refused a path it needed
    "route_timeout",         # the model route did not answer in time
    "missing_dependency",    # a library or binary the harness needs is not there
    "invalid_configuration", # the harness's own configuration did not parse
    "tools_refused",         # the seat refused the harness's calls
    "no_output",             # the harness wrote nothing before it was stopped
    "deadline",              # it spoke, and was stopped at its deadline anyway
    "unknown",               # the log does not say
)

# How a DISPATCH ended. A dispatch is the heartbeat's child process: it is spawned, it does the
# claiming, and it reports what happened. The four words are the whole vocabulary, because the
# question the AOS could not answer before 2026-11-12 was exactly this one -- "did the work
# happen, and if not, why not?" -- and the answer lived in a log file with no consumer.
#
#   dispatched     -- it claimed work and ran it.
#   refused        -- it did not claim work, and it says why (over budget, backing off, ...).
#   crashed        -- it died. The traceback is in the dispatch log; the row says it happened.
#   spawn_failed   -- it never started: the heartbeat could not even launch it.

# SECTION F4-Ceilings

# FILE: holon/execution/service.py (lines 416,428)

    "budget": {"max_running_per_dept": 0, "max_runs_per_dept_per_day": 0,   # 0 = no cap
               "max_results_per_dept_per_day": 0,
               "results_cap_blocks": True,   # False: the results ceiling REPORTS, it does not stop work
               "tokens_per_run": 0, "cost_per_run": 0.0,   # H5: compiled into policy.json; 0 = no cap
               # The heartbeat's script-lane sweep is ONE query with no LIMIT and no cap: it
               # spawns one child per ready script stage, so N ready stages in one tick is N
               # processes on the SQLite single writer at once. Every other lane is bounded --
               # by an employee's `max_concurrency`, by the department ceilings above -- and the
               # lane whose whole promise is "a command runs with no body" was the one that was
               # not. 8 keeps a tick's burst an order of magnitude below the 2-minute cadence's
               # plausible backlog while staying far above any real depth; 0 restores the
               # unbounded behaviour for an instance that wants it.
               "max_script_spawns_per_tick": 8},

# SECTION F5-FIRE

# FILE: holon/execution/service.py (lines 3540,3644)

    def _fire_recurring(self, s: dict) -> dict:
        """A fresh instance of the recurring plan, unless its work was cancelled (the schedule is turned off),
        its command no longer exists (same, with the reason), or the previous instance is still open (this
        firing is skipped, so slow work never piles up)."""
        plan = self.work.get(s["template_id"])
        source = self.work.get(plan["parent_id"])
        if source["status"] == "cancelled":
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its work {source['id']} was cancelled"}
        # THE PLAN ITSELF, NOT ONLY ITS PARENT. This checked `source['status']` and never the
        # plan's, so `holon task cancel <plan_id>` — cancelling the template while the operation's
        # work stayed open — left the schedule firing copies of a cancelled plan forever, with
        # every guard green. A cancelled template is the same fact as a cancelled work, one level
        # down, and it stops the schedule for the same reason.
        if plan["status"] == "cancelled":
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its plan {plan['id']} was cancelled"}
        # THE COMMAND MUST STILL EXIST. A schedule firing a command that is not there fails
        # on every tick and reports it as a run failure — which reads as "the work is
        # failing" when the truth is "the work is gone".
        #
        # AND THE APPROVAL MUST BE THERE — AND IT WAS NEVER ACTUALLY READ. This called
        # `approved_plan(s['template_id'])`, but `template_id` IS the plan task, and `approved_plan`
        # takes a WORK id (`stages(work_id, 'approve', 'done')`, then `needs(approve_id)` to reach the
        # plan). So it returned None on every call, `or {}` made `cmd` the empty string, and
        # `if cmd and ...` skipped the command gate — the pre-flight below was UNREACHABLE. The one
        # guard written to stop a dead command firing forever had never run.
        approved = self.work.approved_plan(source["id"])
        if approved is None:
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its work {source['id']} has no approved plan"}
        # EVERY command the operation runs, not just the one-off `command` field. A step DAG's
        # kernel steps each carry their own command, and a step whose command does not resolve
        # passed this gate entirely — the fire succeeded, the DAG materialised, and the failure
        # landed at run time, where `run_script` disables the schedule that owns the STEP NODE
        # (a node that has no schedule of its own) rather than this one. So it fired the same
        # refusal on every cadence, forever, with the row reading healthy.
        body = (approved.get("output") or {}).get("body") or {}
        for cmd in operation_commands(body):
            if not self._command_resolves(cmd):
                missing = cmd.split(" ")[0]
                self.schedules.set_enabled(s["id"], False)
                with write_txn(self.wconn):
                    self.work._event("schedule", s["id"], None, None,
                                     f"disabled: a command it runs does not resolve on this machine "
                                     f"({missing}); a schedule that cannot run is not a schedule",
                                     actor="kernel")
                return {"schedule": s["id"], "disabled": f"its command does not resolve: {missing}"}
        prev = self.wconn.execute(
            "SELECT id FROM tasks WHERE stage IS NULL AND requested_by=? AND status NOT IN "
            f"({','.join('?' * len(vocab.TERMINAL))})", (f"recurring:{plan['id']}", *vocab.TERMINAL)).fetchone()
        if prev:
            with write_txn(self.wconn):
                self.work._event("schedule", s["id"], None, None, f"skipped: {prev[0]} from the last firing is open",
                                 actor="kernel")
            return {"schedule": s["id"], "skipped": prev[0]}
        return {"schedule": s["id"], "recurring_work": self.work.instantiate_recurring(s["template_id"])["id"]}

    # ── what happened to a dispatch ──────────────────────────────────────────────────────────
    #
    # A dispatch is the heartbeat's CHILD PROCESS. It is spawned, it does the claiming, it runs
    # the body, and it reports what happened. Until 2026-11-12 the report was a line in
    # `execution/runtime/dispatch.log` -- and that file had NO consumer. Measured that day: a
    # dispatch died 246 times in an hour with every guard green. The clock ticked, every schedule
    # still read live, the doctor was silent, the backup ran, and the only evidence was a
    # traceback in a log nothing read.
    #
    # So the outcome is a ROW. The tick writes the dispatch BEFORE it spawns the child, because
    # the child may die before it can write anything -- an OOM kill, a SIGKILL, a crash in the
    # interpreter itself. A dispatch that started and never reported is detectable: it has no
    # outcome, and its run is not alive.

    def begin_dispatch(self, schedule_id: str | None, employee_id: str | None,
                       stage: str | None) -> str:
        """Record a dispatch the moment it is decided, before anything is spawned.

        Best-effort by contract: a ledger that cannot be written must not stop the heartbeat
        from doing its work. A dispatch with no row is a dispatch the doctor cannot see, so the
        failure is worth a line in the dispatch log -- but the heartbeat goes on.
        """
        did = new_id("dispatch")
        try:
            with write_txn(self.wconn):
                self.wconn.execute(
                    "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at) VALUES (?,?,?,?,?)",
                    (did, schedule_id, employee_id, stage, now()))
        except sqlite3.Error as e:
            # **NOT THE DISPATCH LOG.** The audit's finding 4 was "the one file where all of it
            # is written has no consumer", and the fix moved the ledger's successes into a
            # table. The FAILURE path was left writing to that same dead file -- so the one
            # case where the ledger lost a row was the one case nobody could see. A dispatch
            # with no row is a dispatch the doctor's `dispatch.dead` check cannot find, and a
            # check that cannot see it cannot report it.
            #
            # So the failure goes to the audit trail, which HAS a consumer (`holon events`,
            # `holon audit walk`, the chain verifier): the ledger is the hash-chained record
            # of what the organisation did, and a row it could not write belongs in it.
            self._dispatch_log(f"could not record the dispatch {did}: {e}")
            try:
                self.work._event("dispatch", did, None, "unrecorded",
                                 f"the dispatch ledger could not record this dispatch: {e}")
            except Exception:
                pass   # the trail is down too; the line in the dispatch log is all that is left
        return did


# SECTION F6-DUE

# FILE: holon/execution/schedules.py (lines 338,395)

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
                                  (_iso(at), _iso(Cron(s["cron"]).next_after(at)), missed, s["id"]))
                if missed:
                    # The event is the durable half; the column is the queryable half. Both are
                    # written here because a reader that only had the column could not say WHEN
                    # the clock was down, and one that only had the event would have to parse.
                    self.work._event("schedule", s["id"], None, None,
                                     f"missed {missed} window(s) while the clock was down "
                                     f"(the heartbeat did not tick between {_iso(_parse(s['next_run_at']))} "
                                     f"and {_iso(at)}); not replayed", actor="kernel")
                due.append(dict(s))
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

