<!-- rounds 37-39: the third review's findings, all closed -->
## 5f. Round 37: the eighth instance, made by the fix for the seventh

The third review, recovered by re-sending the pack, answered its own first question -- is the
reader-vs-writer shape gone? -- with **no**, and named why:

    round 33:  gated_task_ids  widened to  template: OR work:,  ANY stage
               record_run_outcome still resolved ONE key, ONE stage, via subject_for

Reproduced both directions:

    a SUCCESS   -> record_success('template:T', 'execute')  -> 0 rows -> gate stands
                   a healthy automation stays blocked; the reverter re-locks it 15 min later
    a FAILED probe -> is_probing(primary, stage) misses the work: probe
                   -> record_failure opens a NEW retrying streak beside it
                   -> the probe row stays 'probing', which gated_task_ids ignores
                   -> broken work runs until the reverter catches it

The fix is `subject_keys_for`, which returns every `(key, stage)` the reader can match, and a writer
that acts on all of them.

### What this costs, stated plainly

Seven rounds of closing this shape produced an eighth instance, and the eighth was made by the fix
for the seventh. That is not bad luck; it is the shape. **Every fix is a new pair of readers and
writers, and a fix that widens one side without the other manufactures the next defect.**

The durable rule, which I should have written in round 20: when a key set widens on the read side,
the write side must widen in the same change -- and the test must drive BOTH, because a test that
only checks the reader passes with a broken writer.

## 5g. Round 38: the sweep that could not sweep, and a guard that encoded it

Finding 1B of the third review, and larger than reported.

    sweep_orphans asked:  does the tasks ROW exist?
    law 4 says:           status changes go through Work._set -- it sets 'cancelled'

A cancelled work keeps its row, so its gate was never swept. Worse than the review said: with round
33's join requiring a READY task, such a gate was also invisible to `gated_task_ids` -- neither
enforced nor cleaned. The sweep's own docstring says why that matters: *"a gate that outlives its
subject is the same defect class as a gate with no release: it accumulates."*

And the sweep examined `work:%` alone, so a gate on a DELETED schedule or adopted unit was
un-sweepable too.

    now:  tasks by status (cancelled/done swept, failed KEPT because Work.replan reopens by id)
          schedules by row
          adopted_automations by row
          template: never -- a standing operation's gate is about the operation

### The guard that encoded the defect

`test_the_schedule_refusal_is_sweepable_not_permanent` asserted a `schedule:` gate survives the sweep,
"because no schedules table row is required to keep this". That assertion WAS the accumulation, written
as a test, with a docstring and a green tick.

Its legitimate concern is real -- a gate on a LIVE schedule must survive, or a broken schedule keeps
dispatching -- so it is now two tests. **A guard that encodes a defect is harder to remove than a
missing guard**: it has a name, a rationale, and a passing run behind it.

## 5h. Round 39: strictness where a key is named, not where a question is asked

The residual the third review left. Rounds 30-34 made `subject_key_for` raise for a missing row, and
that was right: a key built from an id alone names nothing, and a wrong id must not look like a right
one.

But the readers inherited it. `Kernel.gated_subject_keys` calls `subject_key_for`, so:

    declare an operation  ->  lifecycle row keyed sch_x
    delete its schedule   ->  the lifecycle row REMAINS (declare does not verify; nothing cascades)
    is_gated('operation', 'sch_x')  ->  ValueError

`holon lifecycle list` prints the row fine -- and then any status surface that iterates
`Lifecycle.all()` and asks "is this one stopped?" crashes on it.

The rule, stated so it does not drift again:

    NAMING a key       ->  strict. An id that resolves to nothing is an error.
    ASKING about one   ->  lenient. "No such automation" and "not stopped" are the same answer.

That is the fourth refinement of this seam in nine rounds, and the first that generalises: the earlier
fixes each named a population (`adopted`, `wake`, `operation`) and this one names a *kind of call*.

With this, all of the third review's findings are closed -- 1A in round 37, 1B and the sweep
populations in round 38, 1C here.
