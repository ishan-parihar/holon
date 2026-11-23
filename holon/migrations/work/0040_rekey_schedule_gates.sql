-- 0040: a schedule's breaker gate was written at a stage the schedule does not have (2026-11-23).
--
-- WHY. The dispatch reaper records a crash under `schedule:<sid>` -- correctly: a wake that
-- dispatches into a crash is that SCHEDULE's failure. But it hardcoded the stage `execute`, while a
-- schedule's own stage is whatever it was created with. Measured live 2026-11-23:
--
--     gate stage=execute   schedule's real stage=research
--     gate stage=execute   schedule's real stage=verify
--     gate stage=execute   schedule's real stage=approve
--
-- A gate is keyed by (subject, stage), and a success clears only the stage the SUCCEEDED task has.
-- So a `research` wake's gate could never be cleared by a `research` success: the write and the read
-- never met. Measured: 5 schedules sat `gated` and 13 sat `retrying` on rows whose stage disagreed
-- with the schedule's, and the only exit from any of them was the Chair's `release()` -- which makes
-- a false positive permanent. 18 rows in all.
--
-- The code is fixed (round 87: the reaper reads the schedule's stage, and `subject_keys_for` links a
-- run to its dispatch's schedule). This repairs the rows the old code wrote, so the fix can reach
-- them. It is a data repair in the shape of 0019: the value is wrong, the mechanism is right.
--
-- ONLY rows written at `execute` are touched, and only where the schedule says otherwise. A gate
-- genuinely recorded at a schedule's real stage is already correct, and a `schedule:` row whose
-- schedule is gone has nothing to re-key it to -- both are left alone by the two guards below.
--
-- WHAT IT DELIBERATELY DOES NOT DO. It does not change `state`, `streak`, `gated_at` or `note`.
-- Re-keying only makes the row reachable by the success path that already exists; the gate still
-- opens and closes on its own rules, and a schedule that has genuinely not succeeded stays gated.
-- A migration that CLEARED gates would be the kernel undoing its own breaker, which is the one
-- thing a breaker must not do silently.

UPDATE automation_gates
   SET stage = (SELECT s.stage FROM schedules s
                 WHERE s.id = substr(automation_gates.subject_key, length('schedule:') + 1))
 WHERE subject_key LIKE 'schedule:%'
   AND stage = 'execute'
   AND EXISTS (SELECT 1 FROM schedules s
                WHERE s.id = substr(automation_gates.subject_key, length('schedule:') + 1)
                  AND s.stage IS NOT NULL
                  AND s.stage <> 'execute');
