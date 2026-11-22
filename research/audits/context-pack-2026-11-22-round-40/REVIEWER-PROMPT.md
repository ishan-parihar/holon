# Reviewer prompt

This is the FOURTH round on the same two files. Rounds one to three found eleven defects between
them; all eleven are closed. The last three rounds closed the final four.

Your job is narrower than before, and Question 1 is the whole point.

**Eleven instances of one shape have been closed. The shape is: a reader asking about a different set
than its writer records.** Read `breaker.py` and `lifecycle.py` END TO END. Answer one question:
does a twelfth instance exist?

- If yes, name it with file and function. That is worth more than anything else in this review.
- If no, say so plainly. A clean answer is a real result and I will record it as one. Do not
  manufacture a finding to avoid an empty answer; a false positive costs me a round.

The eleven, so you can see what "closed" means here and judge whether the fixes are real
(a fuller account with dates is in # SECTION A-STATE):

1. lifecycle rows keyed by schedule id, queried by work id (five rounds, earlier)
2. `subject_key_for('adopted', missing)` fabricated a key (round 30)
3. `subject_key_for('wake', missing)` fabricated a key (round 33)
4. `schedule_gated` read one key while two are written (round 31)
5. `gated_task_ids` joined on stage, so a gate held one task and not the work (round 33)
6. `record_run_outcome` wrote one key while the reader matched two (round 37)
7. `sweep_orphans` tested row deletion while law 4 sets a status (round 38)
8. `sweep_orphans` covered `work:` only (round 38)
9. a deleted schedule crashed `is_gated` through a stale lifecycle row (round 39)
10. `_retired_automations` read `retired` only, so `proposed` automations ran
11. an unclassified failure froze the estate on strike one

Question 2 asks whether the strictness rule is right: **naming a key is strict; asking about one is
lenient.** Name a caller where that split is wrong.

Question 3 asks what is left, ranked by who it hurts: stops healthy work > lets broken work run >
audit.

Rules: cite file and function; label each finding confirmed or plausible; name what would falsify it.
