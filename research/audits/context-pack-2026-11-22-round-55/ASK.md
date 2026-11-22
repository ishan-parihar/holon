# What this round asks

Four prior reviews found twelve instances of one shape: **a reader asking about a different set
than its writer records.** All twelve were closed. Rounds 41-54 then changed code that no external
reviewer has seen. This round reviews only that.

## 1. The coverage check (`_lifecycle_coverage`)

It exists because the live estate was measured ungoverned:

    125 lifecycle rows, all `testing`
    62 operation rows keyed by SCHEDULE ids, 0 of which exist as tasks
    58 recurring tasks with no lifecycle row

Each of those 62 rows was individually valid; none governed anything. Every other doctor check
validates an item, so none could see a missing one.

Read the code and answer:

- Does each query ask exactly what its comment claims? An `operation`'s ref is the recurring
  TASK's id; a `wake` row's ref is a schedule id; an `adopted` row's ref is an adopted id. Are
  the three joins right, and are they the same joins `subject_key_for` and `gated_task_ids` make?
- It is a WARNING. Is that the right severity given the consequence -- 58 operations that will
  not fire until promoted?
- What does it NOT count that it should?

## 2. The adopt command (`holon lifecycle adopt`)

Report-only by default; `--apply` declares; `--then-testing` prevents the pause;
`--prune-orphans` deletes rows whose ref no longer resolves.

- `--prune-orphans` issues a raw `DELETE FROM automation_lifecycle`. Law 4 says status changes go
  through a writer. Is a lifecycle row a status change, and is a raw DELETE here correct?
- It is `chair` actor. Should it be?
- What happens if it is run twice? If it is interrupted halfway? If two run at once?
- Does it report what it did accurately when a declare raises?

## 3. Rank what is left

Order by who it hurts: stops healthy work > lets broken work run > audit. The prior round's
ordering was accepted; challenge it if the newer code changed the balance.

## Rules

- Cite file and function. A finding without a locator cannot be verified.
- Label each `confirmed` (traced in the source in front of you) or `plausible`.
- Name what would falsify it.
- Say plainly if a mechanism is sound. That is a real answer and I will record it as one.
