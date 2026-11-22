<!-- rounds 33-34: the three findings the second review left -->
## 5b. Round 33: the gate stopped one task and called the automation stopped

Two of the three findings the second review left. Both confirmed by driving the real code rather than
reading it, which is the only way either was visible.

### (i) `gated_task_ids` joined on the stage

    gate on (template:t, execute)
      t_exec    excluded   <- the one task at that stage
      t_plan    CLAIMABLE  <- same firing, still runs
      t_ver     CLAIMABLE  <- same firing, still runs

The gate said "this automation is stopped" and two-thirds of its work ran. Two further gaps in the
same join: a gate recorded at the `dispatch` BOUNDARY is not a task stage and could never match, and a
`work:<id>` gate on a RECURRING work missed, because that work's tasks resolve to `template:<id>`.

The join now resolves each task to its subject and tests the subject alone, accepting either key.
A gate on a subject stops every ready task of the work that produced it.

### (iii) `wake` fabricated its key

`subject_key_for` was fixed for `adopted` in round 30. The `wake` branch -- one `if` above it, the
same shape, no lookup at all -- went on returning `schedule:<ref>` for an id nothing held. The second
review named it. **I fixed the branch I was editing and did not read the one above it**, which is the
most ordinary way for a shape to survive a fix.

### The lesson, stated for the fourth time

Rounds 19, 28, 30 and 33 are one lesson: *a fix is a change to a file, and a shape lives in the file.*
Fixing an instance does not fix the shape unless the whole file is read. The reviewer who found these
had not been in the code before; I had been in it for five rounds.

## 5c. Round 34: the split brain, and the shape closed

Finding (ii): `schedule_gated` reads two keys; `subject_key_for` names one. Measured:

    schedule_gated('sch_1')        -> True     the tick stopped it
    is_gated('operation','sch_1')  -> False    its own dossier says healthy

An automation is its schedule and its template together. Asking about one and answering for both is
how a stopped operation reports healthy.

    Kernel.gated_subject_keys(kind, ref) -> every key the automation answers to
    Kernel.is_gated(kind, ref)           -> the question across all of them

Narrow: an ungated neighbour stays clean.

### All three of the second review's findings are now closed

    (i)   gated_task_ids joined on stage        -> round 33
    (ii)  operation named one key               -> round 34
    (iii) wake fabricated its key               -> round 33

### What the two review rounds were worth

The first found four defects I had written. The second found three more of the same shape, one of
them (the unclassified budget) a defect my own fix had introduced. Neither round cost much -- two
packs, 67 KB and 135 KB, both answered in minutes -- and together they found seven defects that
twenty-five rounds of self-review had not.

That is the argument for the practice the goal asks for, stated as a measurement rather than a
belief: **a reviewer with no stake in the code sees the shape; the author sees the instance.**
