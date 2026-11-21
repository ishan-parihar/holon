-- 0011: dream lease -- a pass that died must not wedge the mechanism or the watermark.
--
-- Measured 2026-11-21, before this migration: `Dream.run` inserted `status='running'` and had no
-- lease, no `target_scope`, and no guard against a second concurrent run. Three things followed,
-- and the first two were verified by driving the real code rather than by reading it:
--
--   * a `running` row whose process died stayed `running` forever. Nothing reclaims it.
--   * `Dream.watermark()` reads `ORDER BY started_at DESC LIMIT 1` over rows with a non-NULL
--     `watermark_to` -- so the watermark advances to a pass that NEVER FINISHED, and every run
--     after it is silently skipped. That is quiet, permanent data loss in the one mechanism
--     meant to consolidate what nobody re-reads.
--   * two `holon dream run` calls both proceeded.
--
-- This adds the three pieces the design record named (G6) and the code did not carry:
--
--   * `lease_expires_at` -- a pass claims a lease and a stale one is reclaimable, so a crash
--     costs one interval rather than the mechanism.
--   * `target_scope`    -- what the pass was over, so two scopes may run at once and one may not
--     run twice.
--   * `uniq_active_dream` -- a PARTIAL unique index over active statuses only. A plain unique
--     index would forbid the second dream ever, which is the opposite of what is wanted:
--     sequential passes are the normal case.
--
-- Law 6: a new file, never an edit to an applied one.

ALTER TABLE dream_runs ADD COLUMN lease_expires_at TEXT;
ALTER TABLE dream_runs ADD COLUMN target_scope TEXT;

-- PARTIAL: only a pass INSIDE `run()` holds the scope. `proposed` is deliberately NOT here:
-- a pass that has finished analysing and written its proposals is waiting on a human, and
-- holding the scope until that approval lands would make the mechanism hostage to approval
-- latency -- the dream could never run again on its own. A failed pass is out for the same
-- reason a finished one is: it has released its work.
CREATE UNIQUE INDEX uniq_active_dream
    ON dream_runs(target_scope) WHERE status = 'running';

-- Rows that predate the lease: a `running` one is stale by construction (this migration is the
-- first thing that could have set a lease), so retire it rather than leaving a phantom holder of
-- the scope forever. Its watermark is already recorded; marking it failed loses nothing, and the
-- rationale says it was retired rather than run, so a reader cannot mistake it for a real pass.
UPDATE dream_runs
   SET status = 'failed',
       finished_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
       rationale = COALESCE(rationale, '') ||
                   ' [retired by 0011: predates the lease, so it could not be reclaimed]'
 WHERE status = 'running' AND lease_expires_at IS NULL;
