-- The automation lifecycle: proposed -> testing -> production, or retired.
--
-- WHY A TABLE AND NOT A COLUMN. Three populations carry an automation -- recurring schedules
-- (operations), wake schedules, and the adopted-registry rows -- and they live in three places:
-- `schedules`, `schedules`, and `adopted_automations`. A column on each would be three schemas to
-- keep in step and a fourth population (a future one) nobody remembered. One table keyed by
-- (kind, ref) holds all of them and any that come next.
--
-- WHY TESTING IS THE DEFAULT. R7: none of the existing rows has ever been reviewed, so none may
-- claim to be in production. The backfill below therefore lands every live row in `testing`, which
-- CHANGES NOTHING ABOUT WHAT RUNS -- testing is real work on the real cadence (R4). What changes
-- is that nothing is trusted until the Chair has read its dossier.
--
-- WHY THE FLIP IS ONE ROW. `testing -> production` is the only transition that grants autonomy, so
-- it is a single UPDATE behind a single function (`lifecycle.set_state`) that checks the actor.
-- A grant of autonomy spread across three code paths is a grant nobody can audit.

CREATE TABLE IF NOT EXISTS automation_lifecycle (
  kind       TEXT NOT NULL CHECK (kind IN ('operation', 'wake', 'adopted')),
  ref        TEXT NOT NULL,          -- the task id of a plan, a schedule id, or an adopted unit's id
  state      TEXT NOT NULL DEFAULT 'testing'
             CHECK (state IN ('proposed', 'testing', 'production', 'retired')),
  since      TEXT NOT NULL,
  changed_by TEXT,                   -- 'chair', 'kernel', or an employee ref
  dossier    TEXT,                   -- where the quality dossier was written, when one exists
  note       TEXT,
  PRIMARY KEY (kind, ref)
);

CREATE INDEX IF NOT EXISTS idx_lifecycle_state ON automation_lifecycle(state);

-- THE BACKFILL. Every automation this instance already has enters `testing`. Deliberately NOT
-- `production`: not one of them has a dossier, and R4's whole point is that autonomy is granted
-- after review rather than assumed by default.
INSERT OR IGNORE INTO automation_lifecycle (kind, ref, state, since, changed_by, note)
SELECT 'operation', id, 'testing', datetime('now'), 'kernel',
       'migration 0038: never reviewed, so it runs and is not trusted'
FROM schedules WHERE kind = 'recurring';

INSERT OR IGNORE INTO automation_lifecycle (kind, ref, state, since, changed_by, note)
SELECT 'wake', id, 'testing', datetime('now'), 'kernel',
       'migration 0038: never reviewed, so it runs and is not trusted'
FROM schedules WHERE kind = 'wake';

INSERT OR IGNORE INTO automation_lifecycle (kind, ref, state, since, changed_by, note)
SELECT 'adopted', id, 'testing', datetime('now'), 'kernel',
       'migration 0038: never reviewed, so it runs and is not trusted'
FROM adopted_automations;