# CONTEXT PACK — context-pack-2026-11-24-autonomy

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

# FILE: ASK.md (lines 1,53)

# Three questions on the autonomy machinery

The previous review round covered the authority hierarchy, the grading floors and the lifecycle
flip; all ten of its findings were verified (5 fixed, 4 refuted, 1 rejected). This round covers the
three clauses it did **not** touch.

## Q1 — The dossier and the twice-run probe (objective clause 2)

Clause 2 says a quality dossier is generated per automation, and its load-bearing parts are what it
**actually wrote** (measured, not declared), plus a **twice-run regression probe**.

Live state: 187 of 192 lifecycle rows carry a dossier, but only **68** have a `probed=1` row.
Nothing is at `production`, so the gate has never been exercised.

- Is the dossier's "load-bearing" content genuinely measured, or does part rest on what the
  automation *says* about itself?
- The probe is a command the automation itself supplies. What stops a probe that always passes, and
  would anything notice?
- 187 dossiers exist but only 68 probes. What does the heartbeat's sweep produce, and does a swept
  (unproved) dossier read any differently from a proved one to someone deciding on autonomy?

## Q2 — The breaker (objective clause 3)

Clause 3 says a **class-aware** backoff/circuit-breaker replaces the class-blind time ladder.
Live state: 57 gate rows, 42 `gated` and 15 `retrying`, across 56 distinct subjects — and **all 57
have an empty `check_id`**. `[breaker] class_checks` is unset in the instance config.

- If every gate lacks a `check_id`, what releases a gate, and who decides? Trace the release path.
- Is the disposition genuinely class-aware, or does one class dominate in practice? The measured
  dispatch outcomes are 6906 `refused` against 755 `dispatched` in 24 hours.
- A gate with no bound check is a gate nothing can clear. Is that true here, and what does the
  42-subject `gated` population cost per day?

## Q3 — Refusals (objective clause 5)

Clause 5 says every refusal is **explained** rather than silent. 6906 refusals were recorded in 24
hours against 755 dispatches.

- Sample the refusal population. Does every refusal name a cause a person can act on, or does a
  large share say the same unactionable thing?
- Is any refusal recorded with no reason at all?
- A refusal count 9× the dispatch count could be a healthy system explaining itself, or a loop
  saying the same thing every two minutes. Which is it here, and how would you tell from the data?

## Rules for your answer

- Cite `file:line` for every claim about code. Label each finding **CONFIRMED** (you read the code
  and the control flow supports it) or **PLAUSIBLE** (it depends on something not in this pack).
- Do not propose machinery the objective does not ask for. The objective's five clauses are the
  scope; "while I was here" additions are out of scope.
- Say what you could not determine. A finding you cannot support is worse than no finding.
- Prefer the smallest change that fixes the cause. If the honest answer is "no defect", say so and
  say what you checked.

# SECTION LAW

# FILE: LAW.md (lines 1,50)

# The laws a change here must keep

These are the repository's own. A change that violates one is not a fix.

1. **Stdlib only** under `holon/`.
2. **No harness named under `holon/`.** Harness specifics live in `adapters/`.
3. **One writer per database.** Other capabilities' databases are opened read-only.
4. **Status changes go through `Work._set`**, which logs a hash-chained event. The one exception is
   `Work.replan`, which reopens a terminal work and writes its row and event by hand.
5. **Enumerations come from `vocab.py`; result shapes from `contract.py`.** Copies fail lint.
6. **Schema changes are new migration files.** An edited applied migration fails lint.
7. **Every org term binds to a mechanism** in the INTENT and BYLAWS tables.
8. **Every command declares its actor class** in the registry.
9. **Tests first** for any change to the graph, the contract, security or drivers.
10. **Two stacks, never one system.** A finding about one is never evidence about the other.

## The five clauses under review

1. An automation lifecycle with four states (proposed/testing/production/retired), real-work
   testing, and a **Chair-only** testing→production flip.
2. A generated quality dossier per automation whose load-bearing parts are what it **actually
   wrote** (measured, not declared) and a **twice-run regression probe**.
3. All budget/run ceilings unlimited with the infrastructure retained, and a **class-aware**
   backoff/circuit-breaker replacing the class-blind time ladder.
4. The lifecycle applied to **all** operations, wake schedules and adopted units, with **testing as
   the migration default**.
5. **Every refusal explained** rather than silent.

## Defect shapes that recur here

- **A reader consults a different population than its writer records** (a row keyed by task class
  written by one function, read only at the `*` fallback by its sibling).
- **A loop that says the same thing every tick instead of once.**
- **A guard that passes because the thing it guards no longer exists** -- green, and enforcing nothing.
- **A refusal naming the wrong gate** -- the nearest mechanism, not the one that held the work.
- **A row read from the wrong level of a hierarchy** -- a work and its stage share a title, so
  counting both reports a duplicate that is not one.

## What a fix must include

- A guard test that fails without the fix, mutation-verified.
- A row in `docs/REGRESSION.md` naming that test.
- Zero lint errors and zero warnings under `holon lint --strict`.

## What is out of scope

- Hiring, firing, or changing an employee's authority grade. That is the Chair's.
- Any change to the four-tier authority table's *policy*. The tiers are set.
- Deleting or rewriting the Chair-attested audit-chain break at event 1815.
- Anything in the second stack (the Chair's production venture runtime).

# SECTION MEASURED

# FILE: src/MEASURED.txt (lines 1,3)

MEASURED 2026-11-24T18:25:54.452805+00:00 [LIVE]
automation_lifecycle rows=192 proved=95
gates (gated+probing)=77

# SECTION EVIDENCE

# FILE: src/dossier-measured-writes.py (lines 1,39)

def measured_writes(k, subject: str) -> dict:
    """What this automation actually wrote, counted from `outputs`.

    `has_run` is separate from the count on purpose: "it has never run" and "it ran and wrote
    nothing" are different findings with different repairs, and a single zero collapses them.
    """
    pop = _population(subject)
    conn = k.wconn
    if pop is None:
        # An adopted unit: no runs, and the reason is stated rather than a zero being reported.
        return {"outputs": 0, "by_kind": {}, "has_run": False, "runs_seen": 0,
                "tokens": _token_summary(k, subject)}
    join, where, arg = pop
    # The outputs of the same population, counted through the same join. Two queries per reader
    # would let them drift apart the way the three copies of this join did.
    if where.startswith("d.schedule_id"):
        rows = conn.execute(
            "SELECT o.kind AS kind, count(*) AS n FROM outputs o "
            "JOIN runs r ON r.id = o.run_id JOIN dispatches d ON d.run_id = r.id "
            "WHERE d.schedule_id = ? GROUP BY o.kind", arg).fetchall()
    else:
        rows = conn.execute(
            "SELECT o.kind AS kind, count(*) AS n FROM outputs o "
            "JOIN runs r ON r.id = o.run_id " + join[len("FROM runs r "):]
            + "WHERE " + where + " GROUP BY o.kind", arg).fetchall()
    total_runs = conn.execute(
        "SELECT count(*) " + join + "WHERE " + where, arg).fetchone()[0]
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



# FILE: src/dossier-probe.py (lines 1,99)

def probe_from_own_runs(k, subject: str, *, times: int = 2) -> dict | None:
    """The automation's OWN successful runs as the twice-run probe, when there is no command to run.

    WHY THIS EXISTS. Objective 2 asks for a dossier whose load-bearing parts are measured, not
    declared, and a twice-run regression probe. `regression_probe` supplies one by RUNNING a command
    twice -- which needs a command, and the heartbeat's sweep has none: re-running an operation's own
    command automatically could have side effects (a digest that sends, a posting that publishes), so
    the sweep is right to attach a dossier that says `{"ran": false, "reason": "no probe command was
    supplied"}`.

    But the flip gate refuses a dossier that was never proved, and `holon lifecycle dossier --probe`
    is the only producer of `probed=1` -- so with no automatic producer, EVERY automation stays in
    `testing` forever. Measured live 2026-11-23: 125 automations, 125 dossiers, **0 probed, 0 in
    production.** The gate was right and the estate was stuck, because nothing connected the two.

    The evidence was already there. A twice-run probe asks one question -- does this automation still
    work, and does it work the SAME way twice? -- and an automation that has run its own real work
    twice and succeeded has answered it with something stronger than a synthetic double-run: the real
    input, the real side effects, the real verdict. So when no command is supplied, read the runs.

    It is still MEASURED, not declared: the count comes from `runs`, the ids are recorded, and a
    failure or a timeout in the history is reported rather than hidden. `source` names which kind of
    probe this is, so a reader never mistakes an observed history for a commanded one.
    """
    pop = _population(subject)
    if pop is None:
        # An adopted unit: no kernel runs to read, and the reason names it. The message lives here
        # rather than at the call site so a reader cannot report a bare false for a unit it never
        # looked at.
        return {"ran": False, "reason": _NO_RUNS_NOTE}
    join, where, arg = pop
    conn = k.wconn
    rows = list(conn.execute(
        f"SELECT r.id AS id, r.started_at AS started_at, r.status AS status "
        f"{join} "
        f"WHERE {where} AND r.status = 'succeeded' ORDER BY r.started_at DESC LIMIT ?", (*arg, times)))
    if len(rows) < times:
        # "0 SUCCESSES" IS TWO DIFFERENT FINDINGS AND THIS USED TO COLLAPSE THEM. The query above
        # filters to `status = 'succeeded'`, so an automation that has NEVER RUN and one that has run
        # ten times and failed every one both arrived here with `len(rows) == 0` and both were told
        # "only 0 successful run(s) in its own history". The repairs are opposite: the first needs
        # its schedule looked at, the second needs its failures read. `measured_writes` states this
        # rule in its own docstring -- "it has never run" and "it ran and wrote nothing" are
        # different findings with different repairs, and a single zero collapses them -- and the
        # function next to it broke it.
        #
        # MEASURED LIVE 2026-11-24: 33 wakes have never run at all, and **7 have run and still have
        # fewer than two successes**. The seven are the interesting ones: something is failing them
        # repeatedly, and the dossier said only that they had not succeeded.
        total = conn.execute(
            f"SELECT count(*) {join} WHERE {where}", (*arg,)).fetchone()[0]
        if not total:
            return {"ran": False, "seen": 0, "succeeded": len(rows),
                    "reason": ("it has never run: no run at all is reachable for this automation, "
                               f"so a twice-run probe needs {times} and there is nothing to read")}
        return {"ran": False, "seen": total, "succeeded": len(rows),
                "reason": (f"it has run {total} time(s) but only {len(rows)} succeeded, and a "
                           f"twice-run probe needs {times}: this automation is FAILING, not "
                           f"unexercised -- read its failed runs rather than its schedule")}
    # THE TWO SUCCESSES MAY BE OLD AND THE AUTOMATION MAY HAVE REGRESSED SINCE. The query filters
    # `status='succeeded'` BEFORE the LIMIT, so an automation with two successes from January and a
    # failure an hour ago answered `ran: True, "succeeded twice"` -- reading identically to a healthy
    # one. The docstring above claims "a failure or a timeout in the history is reported rather than
    # hidden", and for any automation that has since failed that was false.
    #
    # MEASURED 2026-11-24 by a fresh-context reviewer of the autonomy pack, then reproduced
    # synthetically: two succeeded runs followed by a newer failed one returned "succeeded twice"
    # with no mention of the failure. The newest run is the one that answers "does it STILL work",
    # which is the question the flip gate asks, so it is read and reported.
    _newest = conn.execute(
        f"SELECT r.id AS id, r.status AS status, r.started_at AS started_at {join} "
        f"WHERE {where} ORDER BY r.started_at DESC LIMIT 1", (*arg,)).fetchone()
    _regressed = _newest is not None and _newest["status"] != "succeeded"
    return {
        "ran": True,
        "source": "own_runs",
        "times": len(rows),
        "runs": [{"run": r["id"], "at": r["started_at"]} for r in rows],
        # A Regressed subject is NOT proved: the twice-run evidence is real but stale, and a
        # boolean `probed=1` on it would tell the Chair a failing automation may be flipped.
        "verdict": ("regressed since: the newest run did not succeed" if _regressed
                    else "succeeded twice"),
        "regressed": _regressed,
        "newest": ({"run": _newest["id"], "at": _newest["started_at"],
                    "status": _newest["status"]} if _newest else None),
        "note": ("observed from the automation's own successful runs, not a commanded double-run: "
                 "the real input, the real side effects, and the kernel's own verdict on each"),
        # WHAT THIS DOES NOT ESTABLISH, stated rather than left to the reader. A commanded probe
        # compares two outputs and so speaks to DETERMINISM; an automation's own history says it
        # succeeded twice, on two different inputs, at two different times -- which is the question
        # the flip gate actually asks (does it still work?) and is not the same claim. A reader who
        # takes `probed=1` for "deterministic" would be over-reading it, so the limit travels with
        # the evidence.
        "limits": ("success on two real firings, not a determinism comparison: the two runs had "
                   "different inputs and no output equality was checked. Use "
                   "`holon lifecycle dossier <ref> --probe '<command>'` when a like-for-like "
                   "comparison matters"),
    }


# SECTION EVIDENCE

# FILE: src/breaker-disposition.py (lines 1,56)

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
        # A DISPATCH CRASH gets ONE retry, not zero. The distinction is what the failure IS: an
        # operational REFUSAL is a condition that will still hold on the next attempt (a spent
        # allowance, an active backoff), so spending an attempt on it buys nothing. A CRASH is an
        # event -- the process raised -- and a single crash is not a pattern. Measured live
        # 2026-11-21: exactly 6 crashes all-time on 3 schedules, all on one day, each a single
        # event; budget 0 would have gated all three permanently on the first crash, and nothing
        # would ever clear them because a gate must not open on a clock.
        #
        # One retry lets a transient crash pass while a schedule that crashes again is gated --
        # which is the shape the breaker is for. Note the recorder only routes CRASHES here; a
        # refusal is deliberately not recorded at all (see `Kernel.record_dispatch`).
        return "operational", 1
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
    # NULL and 'unknown': ONE retry, not zero. FOUND BY THE ROUND-32 REVIEW (S1): with zero, the
    # FIRST unclassified failure gates, and a NULL class has no `[breaker] class_checks` key, so
    # `check_id` is None and `enter_probing` refuses it -- the gate cannot auto-re-arm and only the
    # Chair's release clears it. MEASURED 2026-11-20: 615 of 758 failed runs on this estate (81.1%)
    # frozen by a single hiccup the classifier could not name. RE-MEASURED 2026-11-24: 19 of 912
    # (2.1%) -- the classifier now names 97.9% of failures, so the population this guards is small
    # and the 81.1% is history, not a live property. Dated because a review round read the
    # undated figure as current and reported the 81.1% as an open defect. The absence of a class is the classifier's
    # SILENCE, not evidence of a broken automation, so it gets the benefit of the doubt. Not three
    # either: a pattern of unclassified failures is still a pattern, and two in a row stops.
    if cls is None or cls == "unknown":
        return "agent", 1
    # Any OTHER class: a real, named cause the disposition above did not claim. It keeps the
    # class's own budget rather than a guess.
    return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)


# FILE: src/breaker-probe-release.py (lines 1,34)

class Breaker (excerpt: the probe and release path)

    def release(self, subject: str, stage: str, *, by: str = "chair") -> bool:
        """An operator release: the one way a gate opens without a check passing.

        `probing` is releasable too. A probe that never ran -- work deleted, dispatch crashed before
        it created a run, schedule retired meanwhile -- left the row in a state `is_gated` rejects,
        so the one escape from a gate was unavailable exactly when it was most needed.
        """
        row = self.gate(subject, stage)
        if row is None or row["state"] not in ("gated", "probing"):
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


# SECTION EVIDENCE

# FILE: src/refusal-sentence.py (lines 1,50)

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
        not refuse this dispatch and must not be named as though it had.
        """
        backed_now = set(self.backed_off())
        gated_now = self._gated_modes(backed_now)
        narrowed = self._claimable_for(employee_id, stage, backed_now)
        # WAS THE BREAKER ACTUALLY WHAT REFUSED THIS DISPATCH? `narrowed` is the with-gates answer
        # and nothing read the without-gates one, so "not narrowed" was treated as "the breaker held
        # it" -- true whenever the queue was empty AND any unrelated subject anywhere was gated,
        # which is nearly always (57 gates on the live estate). The comparison is the whole question:
        # if the employee could claim the same nothing without the gates, the gate did not refuse
        # this dispatch and must not be named as though it had. MEASURED 2026-11-24 by the
        # autonomy-pack reviewer; reproduced synthetically with an empty queue and zero gates.
        _without = (self._claimable_for(employee_id, stage, set())
                    if (gated_now and not narrowed) else None)
        # The breaker is the cause ONLY IF the work existed and the gates are what removed it:
        # `_without` true and `narrowed` false. A queue that was empty either way is not a gate's
        # doing, and naming one there is the defect this whole function exists to prevent.
        if gated_now and not narrowed and _without:
            if "circuit breaker" not in why:
                return ("the only work it could claim is held by the circuit breaker "
                        f"({', '.join(sorted(gated_now))})")
            return why
        if not narrowed:
            # SAY WHETHER THE BREAKER WAS EVEN IN THE ROOM. This branch is reached whenever the
            # employee's own queue held nothing claimable -- which is usually just an empty queue --
            # and it hardcoded "once the circuit breaker's holds are subtracted" whether or not any
            # subject was gated. With 57 gates on the live estate the phrase was usually true by
            # accident, and with none gated it asserted a hold nobody made. MEASURED 2026-11-24 by
            # the autonomy-pack reviewer, then reproduced synthetically: an employee with no claimable
            # work and an estate with ZERO gates was told no ready stage was free "once the circuit
            # breaker's holds are subtracted". An unactionable cause for an actionable emptiness sends
            # the operator to the breaker to fix something the breaker did not do.
            # AND DO NOT NAME THE BREAKER WHEN IT HOLDS NOTHING. A sentence that says
            # "nothing is breaker-held right now" still tells the reader to go look at the breaker.
            # The empty queue is the whole finding; say only that.
            return (f"{why}; no ready {stage or 'requested'} stage is free for this employee")
        return why

# SECTION EVIDENCE

# FILE: src/mis-tiered-predicate.py (lines 1,12)

def _runs_a_holon_command(body: str) -> bool:
    """Does this unit's body actually INVOKE a `holon` executable?

    MEASURED 2026-11-24: the test was `"holon " in body or "/holon/" in body`, and the second
    alternative matched any path under the instance root -- so all five adopted units that run
    `python .../holon/departments/<dept>/scripts/<x>.py` were reported as "runs a `holon`
    command", which is false. The finding is "this WORK is in the wrong tier"; a script that
    happens to live under the instance root is not a `holon` command, and the remedy the message
    names (`holon operation add`) does not apply to it.
    """
    return re.search(r"(?:bin/holon|(?:^|[\s='\"(])holon)\s+[a-z]", body or "") is not None

