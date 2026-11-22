# What this round asks

Two prior rounds found seven defects. This is the third round on the same code, and the questions are
deliberately narrow.

## 1. Is the reader-vs-writer shape gone from these two files?

Round 32 found three instances after round 27 found four. Rounds 33-34 closed the three. The claim I
want tested: **every reader in `breaker.py` and `lifecycle.py` now asks about the same population its
writer recorded.** Read both files end to end, not the parts that changed. If a fifth round finds a
fourth instance, the shape was never the problem -- my reading of the files was.

## 2. Are the two NEW readers right?

Rounds 33-34 added:

- `gated_task_ids` now keys on the SUBJECT, not the stage, and accepts `work:<id>` as well as
  `template:<id>`. The risk: a work with several stages where one is gated now has ALL its stages
  excluded. If a legitimate pattern wants one stage held and another running, that is now impossible.
  Does such a pattern exist in this codebase?

- `gated_subject_keys(kind, ref)` returns TWO keys for an operation and ONE for the others.
  `is_gated(kind, ref)` is true if ANY key is gated. The risk: an automation with one broken key and
  one healthy key reports gated, which is right -- but a caller that wants to know WHICH key, and
  why, gets a boolean. Is that lossy in a way that matters?

- `subject_key_for` now raises for a missing row of any kind. The risk: a caller that legitimately
  holds an id for something that has been DELETED now gets an exception in a path that used to
  return a string. Find such a caller if one exists.

## 3. What is the next defect, ranked by who it hurts?

The prior round's severity ordering was: stops healthy work > lets broken work run > audit. I have
followed it. Tell me if it is still right, and name the highest-severity thing you can find with a
locator.

## Rules

- Cite file and function for every claim.
- Label each finding `confirmed` (traced in the source in front of you) or `plausible`.
- Name what would falsify it.
- A finding about a file NOT in the pack is welcome but must be marked as such.
