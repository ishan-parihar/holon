# What this round asks

A prior review round (Hydrogen, xhigh) produced four findings. All four are now closed, plus three
defects it found in its own first pass. This round asks two questions.

## 1. Are the fixes right, and did any of them introduce a new defect?

Each fix is small and each has guard tests, but a fix that closes one seam can open another. The
riskiest, in my own estimation:

- **`record_failure` now refuses to un-gate.** A gated subject stays gated regardless of a later
  failure's mode or budget. The failure mode this could introduce: a subject gated on a WEAK
  criterion (say `efficacy` after one bad result) can now never be retried by the breaker even if
  the next three runs would have succeeded. Is that right, or does it make the breaker sticky in a
  way that stops healthy work?

- **`schedule_gated` now consults two keys** (`schedule:<id>` and `template:<id>`) at ANY stage.
  The risk: a gate on a template stops every schedule that fires it. If one operation is broken, do
  its neighbours go down with it? The test says no, but the test is mine.

- **`subject_key_for('adopted', missing)` now raises.** The CLI and the service both call it. I
  checked both callers reach it only with a row in hand, but a caller I have not found would now get
  an exception where it used to get a string.

- **`_retired_automations` now holds `proposed` too.** The tick's stop list. If a schedule is
  declared `proposed` and an operator expects it to run, it now silently does not. Is that the right
  default, and does anything tell them?

- **`[breaker] class_checks.<class>` is new config.** The kernel invents no check; an unset class
  binds nothing. Is "no check bound" the right default, or should a missing mapping be a warning?

## 2. What did the fixes miss?

The prior round's sharpest finding was that a reader consulted a different population than its
writer. I closed four instances of that in four rounds. The question is whether the SHAPE is gone or
only the instances I happened to look at.

Specifically:
- Are there other places where a subject is keyed one way and read another?
- Is `proposed` now the only state with a behaviour, or do `testing`/`production`/`retired` each
  have exactly one? A four-state machine where three states are decorative is a two-state machine
  with extra rows.
- The breaker has four modes and four budgets. Are any of the budgets now wrong given that a gated
  subject cannot be un-gated by another failure?

## What would falsify each answer

Name the file and the function. A finding I cannot locate is one I cannot fix.
