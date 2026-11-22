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